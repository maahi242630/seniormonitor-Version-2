#!/opt/bin/python
import sys
import configparser
import openai

#To write to logfile, python provides logging package
# we can import the logging package and using its capabilities
# to log
import logging
import datetime
# RPi is library for Raspberry Pi
import RPi.GPIO as GPIO
# gpiozero is library that lets you control and read Raspberry Pi
# Input output pins
# The MotionSensor lets you read input and output to PIR sensor
from gpiozero import MotionSensor
import time
import os
# from twilio package, we only need the Client class
# so we imported only the client class
from twilio.rest import Client

#SlotRecord is used to track information of events happening
#in a given slot

# Slot Record is class that represents the slot
class SlotRecord:
# __init__ is the constructor
# __init__, the constructor, takes as argument beginDateTime, endDateTime, and index
# The slot has attributes begineDateTime, endDateTime, motionDetectedCounter
# validSlot and index
# In python, all member functions of a class take the object (self) as the first
# argument. To access the attribute of the object in the function, you use the
# syntax self.attributeName in our case self.beginDateTimeObj
    def __init__(self, beginDateTimeObj, endDateTimeObj, index):
        self.beginDateTimeObj = beginDateTimeObj
        self.endDateTimeObj = endDateTimeObj
        self.motionDetectedCounter = 0
        self.validSlot = True
        self.index = index
# print is a function of SlotRecord that logs the values of the
# attributes of object of type SlotRecord
    def print(self):
        logging.info("sr index {} beginDateTimeObj {} endDateTimeObj {} motionDetectedCounter {} "\
                     .format(self.index, self.beginDateTimeObj,  self.endDateTimeObj,\
                                             self.motionDetectedCounter))

def isProgramInTrainingMode():
    
    unique_dates = set()
    try:
        with open("sm.timestamp", "r") as file:
            for line in file:
                if len(line) < 10:
                    break;
                date = line.split()[0]  # Extract the date part
                unique_dates.add(date)
        logging.info("Unique dates in sm.timestamp {}".format(sorted(unique_dates)))
        if len(unique_dates) < 3:
            return True
        return False
    except Exception as e:
        logging.info("isProgramInTrainingMode an unexpected error occurred {}".format(e))




def getPotentialTimeSlotsStringFromOpenAi():
    logging.info("getPotentialTimeSlotsStringFromOpenAi ")
    openAiClient = openai.OpenAI(api_key="")

    detectedTimeStamps = ""
    with open("sm.timestamp", "r") as file:
        detectedTimeStamps = file.read()

    promptPrefix = """
    Analyze the following motion detection timestamps and predict half-hour time slots where motion is expected to be detected in future days with a probability greater than 60%. 
Group detections into 30-minute slots and identify time ranges that show consistent patterns. 
Return only the projected half-hour slots in the exact format: "HH:MM,HH:MM,...".
Do not include any explanations or additional text.
    Timestamps:
    """


    promptOpenAi = promptPrefix + detectedTimeStamps 
    logging.info("promptOpenAi {} ".format(promptOpenAi))

    try:
        # Call OpenAI API for processing
        response = openAiClient.chat.completions.create(
            model="gpt-4",
            messages=[{"role": "user", "content": promptOpenAi}]
        )
        

        # Extract and process the response
        predicted_slots_text = response.choices[0].message.content.strip()
        logging.info("raw predicted_slots_text {} ".format( predicted_slots_text))
        predicted_slots_text = predicted_slots_text.replace('"', '')
        predicted_slots_text = predicted_slots_text.replace(':', '')
        return predicted_slots_text
        
    except Exception as e:
        logging.info("getPotentialTimeSlotsStringFromOpenAi an unexpected error occurred {}".format(e))
    return ""


    
    
    
# prepareMonitorArrayFromConfigInfo takes as input the configParser object and isDemo flag.
# This function prepares the monitor array.
# Monitor array has slots for the monitored time period.
# Monitor time perioed is obtained from the configParser object
# ConfigParser object has read it from the configuration file

#It prepares the slotArray

def prepareMonitorArrayFromConfigInfo(config, isDemo):
    logging.info("prepareMonitorArrayFromConfigInfo isDemo {}".format(isDemo))
# create an empty slotRecordArray. This will contain all the slotRecords.    
    slotRecordArray = []

    today = datetime.datetime.today().strftime('%Y%m%d')

    logging.info("today {} {}".format(today, datetime.datetime.today().strftime("%H%M%S")))

    monitorStartHour=config['DEFAULT']['MonitorStartHour']
    monitorEndHour=config['DEFAULT']['MonitorEndHour']
    slotDuration=config['DEFAULT']['SlotDuration']

    beginDateTimeStr = today + monitorStartHour
    beginDateTimeObj = datetime.datetime.strptime(beginDateTimeStr, "%Y%m%d%H%M")

    endDateTimeStr = today + monitorEndHour
    endDateTimeObj = datetime.datetime.strptime(endDateTimeStr, "%Y%m%d%H%M")
    logging.info("beginDateTimeObj {} endDateTimeObj  {} slotDuration {} "\
                 .format(beginDateTimeObj ,endDateTimeObj, slotDuration))
    if(isDemo):
        logging.info("Demo mode. Overriding monitoring window for demo")
        now = datetime.datetime.now()
        demoBeginTime = now + datetime.timedelta(seconds=5)
        demoEndTime = now + datetime.timedelta(seconds=25)
        logging.info("demoBeginTime {}  demoEndTime {} ".format(demoBeginTime, demoEndTime))
        beginDateTimeObj = demoBeginTime.replace(microsecond=0)
        endDateTimeObj = demoEndTime.replace(microsecond=0)
        slotDuration = 5
        logging.info("beginDateTimeObj {} endDateTimeObj {} slotDuration {}"\
                     .format(beginDateTimeObj, endDateTimeObj, slotDuration))


    index = 0
    tempDateTimeObj = beginDateTimeObj
    while(tempDateTimeObj < endDateTimeObj):
        #Creating individual slots in the given interval
        slotDateTimeBegin = tempDateTimeObj
        tempDateTimeObj = tempDateTimeObj + datetime.timedelta(seconds=int(slotDuration))
        slotDateTimeEnd = tempDateTimeObj
        slotRecord = SlotRecord(slotDateTimeBegin, slotDateTimeEnd, index)
        logging.info("slotRecord {} {} {} {} {}".format(\
                                                        slotRecord.index, \
                                                        slotRecord.beginDateTimeObj, \
                                                        slotRecord.endDateTimeObj, \
                                                        slotRecord.motionDetectedCounter, \
                                                        slotRecord.validSlot))
        slotRecordArray.append(slotRecord)
        index += 1

    logging.info("leaving prepareMonitorArrayFromConfigInfo ")

    return slotRecordArray


# prepareMonitorArrayFromTimSlotString takes as input the time slot string in the format
#  HHMM,HHMM,HHMM,HHMMM,....  ie. starttime,endtime,starttime,endtime,....
# This function prepares the monitor array from the input string 
# Monitor array has slots for the monitored time period.

#It prepares the slotArray


def prepareMonitorArrayFromTimeSlotString(slotString):
    logging.info("prepareMonitorArrayFromTimeSlotString ")
# create an empty slotRecordArray. This will contain all the slotRecords.
    slotRecordArray = []
    try:
        today = datetime.datetime.today().strftime('%Y%m%d')

        logging.info("today {} {}".format(today, datetime.datetime.today().strftime("%H%M%S")))


        timeStampList = slotString.split(",");
#        logging.info("length of timeStampList {} timeStampList {} ".format(len(timeStampList), \
#                                                                       timeStampList))
        slotRecordIndex = 0
        idx = 0
        while idx < len(timeStampList):
            slotBeginTime = timeStampList[idx]
            slotBeginDateTimeStr = today + slotBeginTime
            slotBeginDateTimeObj = datetime.datetime.strptime(slotBeginDateTimeStr, "%Y%m%d%H%M")
            idx += 1
            slotEndTime = timeStampList[idx]
            slotEndDateTimeStr = today + slotEndTime
            slotEndDateTimeObj = datetime.datetime.strptime(slotEndDateTimeStr, "%Y%m%d%H%M")
            idx += 1
#            logging.info("slotBeginDateTimeStr {} slotEndDateTimeStr {}".format(slotBeginDateTimeStr,\
#                                                                                slotEndDateTimeStr))
#            logging.info("slotBeginDateTimeObj {} slotEndDateTimeObj {}".format(slotBeginDateTimeObj,\
#                                                                                slotEndDateTimeObj))
            slotRecord = SlotRecord(slotBeginDateTimeObj, slotEndDateTimeObj, slotRecordIndex)
            logging.info("slotRecord {} {} {} {} {}".format(\
                                                            slotRecord.index, \
                                                            slotRecord.beginDateTimeObj, \
                                                            slotRecord.endDateTimeObj, \
                                                            slotRecord.motionDetectedCounter, \
                                                            slotRecord.validSlot))
            slotRecordArray.append(slotRecord)
            slotRecordIndex += 1
        logging.info("leaving prepareMonitorArrayFromTimeSlotString")
        return slotRecordArray
    except Exception as e:
        logging.info("prepareMonitorArrayFromTimeSlotString an unexpected error occurred {}".format(e))
    return slotRecordArray



def getTwilioClient(config):
    logging.info("getTwilioClient")
    twilioAccountSid = config['DEFAULT']['TwilioAccountSid']
    twilioAuthCode = config['DEFAULT']['TwilioAuthCode']
    logging.info("twilioAccountSid -{}-, twilioAuthCode --{}-"\
                 .format(twilioAccountSid, twilioAuthCode))
# Client is a Class from twilio library. This helps make calls
# using Twilio APIs
    twilioClient = Client(twilioAccountSid, twilioAuthCode)
    return twilioClient

def makeAlarmCall(twilioClient, config):
    logging.info("makeAlarmCall")
    alarmMessage = config['DEFAULT']['AlarmMessage']
    callerPhoneNumber =  config['DEFAULT']['CallerPhoneNumber']
    receiverPhoneNumber = config['DEFAULT']['ReceiverPhoneNumber']


#    message = twilioClient.messages.create(
#        body=alarmMessage,
#        from_=receiverPhoneNumber,
#        to=callerPhoneNumber,
#    )    

#    logging.info("message status {} ".format(message.status))
    
# Twi ml Twilio markup language    
    twimlMessage = "<Response><Say> " + alarmMessage + "</Say> </Response>"
    logging.info("alarmMessage -{}- , receiverPhoneNumber -{}- , callerPhoneNumber -{}- "\
                 " twimlMessage -{}- "\
                 .format(alarmMessage, callerPhoneNumber, receiverPhoneNumber, twimlMessage))
    try:
        call = twilioClient.calls.create(
            twiml=twimlMessage,
            to=receiverPhoneNumber,
            from_=callerPhoneNumber,
        )
        logging.info(" call response {} ".format(call.sid))
        logging.info(" returning from makeAlarmCall ")
    except Exception as e:
        logging.info("makeAlarmCall an unexpected error occurred {}".format(e))


#  printSlotRecordArray function takes as input slotRecordArray
# It iterates over the slots in the soltRecordArray and calls
#  function print on each slot
def printSlotRecordArray(slotRecordArray):
    logging.info("printSlotRecordArray ")
# In the for loop, it is iterating over the slots in the slotRecordArray
# say there are 3 slots, a1, a2 and a3 in the slotRecordArray
# slotRecord will first point to a1.
# then function print will be called on object a1
# slotRecord will then point to a2.
#   function print will be called on object a2
# then slotRecord will point to a3
#   and function print will be called on object a3

# function print first hidden argument is a variable called
# self and it points to the object. In our case, self will
# point first to a1, then to a2 and then to a3
# we are calling a1.print()
# You can assume we are use it as print(a1)
# In the print function, a1 is the first argument and its name is self

    for slotRecord in slotRecordArray:
        slotRecord.print()


def checkForMotionDetection(slotRecordArray):
    logging.info("checkForMotionDetection  ")
    idx = 0
    for sR in slotRecordArray:
        logging.info("Slot idx {} index {} beginDateTimeObj {} endDateTimeObj {} motionDetectedCounter {} "\
                     .format(idx, sR.index, sR.beginDateTimeObj,  sR.endDateTimeObj,\
                                             sR.motionDetectedCounter))
        if sR.motionDetectedCounter > 0:
            logging.info("MotionDetecded. Returning True")
            return True
        idx +=1
    logging.info("No  MotionDetecded. Returning False")
    return False


def areAllSlotsHigh(slotRecordArray):
    logging.info("areAllSlotsHigh  ")
    allSlotsHigh = True
    idx = 0
    for sR in slotRecordArray:
        logging.info("Slot idx {} index {} beginDateTimeObj {} endDateTimeObj {} motionDetectedCounter {} "\
                     .format(idx, sR.index, sR.beginDateTimeObj,  sR.endDateTimeObj,\
                                             sR.motionDetectedCounter))
        if sR.motionDetectedCounter == 0:
            logging.info("MotionDetecded NOT detected in current slot")
            allSlotsHigh = False
        idx +=1
    logging.info("areAllSlotsHigh allSlotsHigh {} ".format(allSlotsHigh))
    if allSlotsHigh:
        return True
    
    return False


# if currentDateTimeObj is before than slot window start, returns -1
# if currentDateTimeObj falls in existing slot returns index of the slot
# if currentDateTimeObj falls beyond the last slot, return -2
def findCurrentTimeSlotIndex(slotRecordArray, currentDateTimeObj):
    logging.info("in findCurrentTimeSlotIndex currentDateTimeObj  {}".format(currentDateTimeObj))
    idx = 0
    for sR in slotRecordArray:
        logging.info("sR.beginDateTimeObj {} sR.endDateTimeObj {} currentDateTimeObj {}"\
                     .format(sR.beginDateTimeObj, sR.endDateTimeObj, currentDateTimeObj))
        if(sR.beginDateTimeObj > currentDateTimeObj):
            logging.info("currentDateTimeObj is before the slot window start, returns -1")
            return -1
        if((sR.beginDateTimeObj < currentDateTimeObj)
           and (currentDateTimeObj <= sR.endDateTimeObj)):
            logging.info("Found the slot at idx {}  ".format(idx))
            return idx
        idx += 1
    logging.info("Could not find the slot in the array")
    return -2

def updateSlotRecordArray(slotRecordArray, currentDateTimeObj, slotIdx):
    logging.info("updateSlotRecordArray updating slot idx {} for time {} "\
                 "inital motionDetectedCounter {} " \
                 .format(slotIdx, currentDateTimeObj, \
                        slotRecordArray[slotIdx].motionDetectedCounter))
    slotRecordArray[slotIdx].motionDetectedCounter += 1
    logging.info("updateSlotRecordArray "\
                 "udpated motionDetectedCounter {} " \
                 .format(slotRecordArray[slotIdx].motionDetectedCounter))





#Any application will have some parameters
#In our case, its monitoring start time, monitoring end time etc

#we will read all these from Configuration File. Our configuration file is seniormonitor.config
#For demo, we can customize some of our parameters.

#A file is where information is stored in the computer memory. File can be a simple text file so we can read the data in it or it can be a binary file (non human readable). Binary file can be used by appropriate applications only.
#Pictures are stored as jpg, or bmp or other formats
#Documents are stored as doc or pdf.
#Sheet are stored as excel
#Presentations are stored as .ppt


#In our case, the parameters used by our program are stored in a text file that we have named seniormonitor.config
#When we run our application, it reads this file from the directory.

#What is a directory?
#Directory is  a special type of file that contains other files and directories.

#When we run a program, we can run it as
# programName <argument_1> <argument_2> ....
# The run time environment provides these arguments in the program.
# We can access these arguments using sys object.
# sys.argv specifies number of arguments including the program name.
# sys.argv is the array that points to the program name and arguments
# sys.argv[0] is the program name
# sys.argv[1] is the first argument
# in our case, we provide --demo string as the first argument to run in demonstration mode


#python program has to be run by python interpreter
# so if my program name is test.py, I have to run it as
# /opt/bin/python3.8 test.py
# /opt/bb/bin/python3.8 specifies that python interpreter 3.8 is available in
# opt -> bb -> bin directory


def main():
    isDemo = False
#If the application is being run in demo mode,
# set isDemo to True
# sys.argv tells the number of arguments including file name
    if len(sys.argv) == 2:
        if sys.argv[1] == "--demo":
            isDemo = True
            print ("Running in Demo mode")
    else:
        print("Not in Demo Mode")

# At this point, we know if we are running the program
# in demo mode. If it is in demo mode, isDemo is True
# else isDemo is False


#keyboard is the standard input
#monitor is the standard output
#To keep track of what is going on in the application,
# information needs to be written somewhere
# so applications write all required information to log files
# File is some logical area on the storage where information can be stored

#All applications need this capability. So they implemetned pacakge/library
# logging that applications can use to log to files
# You imported logging and in the next line 
# you are configuring the logging for this application
# As part of configuring the logging, you specify the log file name
# here it is seniormonitor.log
    logging.basicConfig(filename='seniormonitor.log', \
                        format = '[%(lineno)d] %(message)s',\
                        level=logging.INFO)


#configparser reads configuration values from the
#  config file - seniormonitor.config
# 
#The values can then be obtained from the dictionary in configparser


    
    config = configparser.ConfigParser()
    config.read('seniormonitor.config')

    logging.info("Config parameters are MonitorStartHour {} "\
                 " MonitorEndHour {} SlotDuration {} "\
                 " LoopSleepTime {}  "\
                 " TwilioAccountSid -{}- TwilioAuthCode -{}- "\
                 .format(config['DEFAULT']['MonitorStartHour'],\
                         config['DEFAULT']['MonitorEndHour'],\
                         config['DEFAULT']['SlotDuration'],\
                         config['DEFAULT']['LoopSleepTime'],\
                         config['DEFAULT']['TwilioAccountSid'],\
                         config['DEFAULT']['TwilioAuthCode']))

    isTrainingMode = isProgramInTrainingMode()

    
    slotRecordArray = []
    timeSlotString = getPotentialTimeSlotsStringFromOpenAi()
    if len(timeSlotString) == 0:
        slotRecordArray = prepareMonitorArrayFromConfigInfo(config, isDemo)
        logging.info("Printing the slotRecordArray from .prepareMonitorArrayFromConfigInfo")
        printSlotRecordArray(slotRecordArray)
    else:
        slotRecordArray = prepareMonitorArrayFromTimeSlotString(timeSlotString)
        logging.info("Printing the slotRecordArray from prepareMonitorArrayFromTimeSlotString")
        printSlotRecordArray(slotRecordArray)


    if isDemo == True:
        slotRecordArray = prepareMonitorArrayFromConfigInfo(config, isDemo)

    logging.info("==================================")
    logging.info("Printing the slotRecordArray.")
    printSlotRecordArray(slotRecordArray)

    LOOP_SLEEP = config['DEFAULT']['LoopSleepTime']
    if isDemo:
        LOOP_SLEEP = 4
# I am using logical GPIO pin 4        
    GPIO_PIN = 4

# We create an object of type MotionSensor
# This will read the input from PIR sensor
# at logical PIN 4
    pir = MotionSensor(GPIO_PIN)
    twilioClient = getTwilioClient(config)

    slotIdx = 0
    while True:
        logging.info("going to loop sleep \n")
        time.sleep(int(LOOP_SLEEP))
        logging.info("woken up from loop sleep \n")
        
        logging.info("=======================Iteration===============")
        currentDateTimeObj = datetime.datetime.today().replace(microsecond=0)
        logging.info("currentDateTime {} ".format(currentDateTimeObj))
        slotIdx = findCurrentTimeSlotIndex(slotRecordArray, currentDateTimeObj)

        if (slotIdx == -1):
            logging.info("currentDateTime {} falls before monitored window."\
                         .format(currentDateTimeObj))
            continue;
        if (slotIdx == -2):
            logging.info("currentDateTime {} falls outside monitored window."\
                         .format(currentDateTimeObj))
            break;
        logging.info("currentDateTime {} falls into monitored window."\
                     .format(currentDateTimeObj))

        if GPIO.input(GPIO_PIN) == GPIO.HIGH:
            logging.info("Motion detected will update slotIdx {}".format(slotIdx))
            updateSlotRecordArray(slotRecordArray, currentDateTimeObj, slotIdx)
        else:
            logging.info("GPIO_LOW will NOT update slotIdx.")


    isMotionDetected = checkForMotionDetection(slotRecordArray)
    logging.info("isMotionDetected {}".format(isMotionDetected))

    areAllSlotsHighFlag = areAllSlotsHigh(slotRecordArray)
    logging.info("areAllSlotsHighFlag {} ".format(areAllSlotsHighFlag))
        
    if isMotionDetected == False or areAllSlotsHighFlag == True:
        if isTrainingMode == True and isDemo == False:
            logging.info("In training Mode and not in demo mode. Will Not call")
        else:
            makeAlarmCall(twilioClient, config)



if __name__ == "__main__":
    exit(main())







